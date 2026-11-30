"""Open inspection batches that freeze the reference samples for their cells."""
from hashlib import sha256
import json
from typing import Literal

from pydantic import BaseModel

from core.errors import DomainError
from domain.circuits import Ref,circuit
from domain.signatures import Label


class OrientationInput(BaseModel):
    orientation:Literal["normal","reversed"]
    closures:list[Ref]=[]


def batch(conn,code,*,required=True):
    row=conn.execute("SELECT * FROM inspection_batches WHERE code=%s",(code,)).fetchone()
    if required and not row:
        raise DomainError(404,"Inspection batch not found")
    return row


def open_batch(conn,circuit_code,code,actor):
    circuit(conn,circuit_code)
    rows=conn.execute(
        "SELECT code,vertical,horizontal,red,nir,roughness,class FROM spectral_examples ORDER BY code",
    ).fetchall()
    if any(sum(r["class"]==label for r in rows)<12 for label in Label):
        raise DomainError(409,"Each optical class needs twelve reviewed samples")
    digest=sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
    if conn.execute("SELECT 1 FROM inspection_batches WHERE circuit_code=%s "
                    "AND approved_orientation IS NULL",(circuit_code,)).fetchone():
        raise DomainError(409,"This circuit already has an open inspection batch")
    record=conn.execute(
        "INSERT INTO inspection_batches(code,circuit_code,reference_digest,opened_by) "
        "VALUES (%s,%s,%s,%s) RETURNING *",
        (code,circuit_code,digest,actor),
    ).fetchone()
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO batch_reference_examples VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            [(code,r["code"],r["vertical"],r["horizontal"],r["red"],r["nir"],
              r["roughness"],r["class"]) for r in rows],
        )
    return record


def approve(conn,circuit_code,form,actor):
    from domain.closures import close
    from domain.diagnoses import rejudge_batch
    record=conn.execute(
        "SELECT * FROM inspection_batches WHERE circuit_code=%s AND approved_orientation IS NULL "
        "FOR UPDATE",(circuit_code,)).fetchone()
    if not record:
        raise DomainError(409,"No open inspection batch awaits a polarimeter orientation")
    approved=conn.execute(
        "UPDATE inspection_batches SET approved_orientation=%s,approved_by=%s,approved_at=now() "
        "WHERE code=%s RETURNING *",(form.orientation,actor,record["code"]),
    ).fetchone()
    approved["rejudged"]=rejudge_batch(conn,approved)
    approved["signed"],approved["failed"]=[],[]
    for code in form.closures:
        try:
            with conn.transaction():
                close(conn,code,actor)
            approved["signed"].append(code)
        except DomainError as exc:
            approved["failed"].append({"alert_code":code,"detail":exc.detail})
    return approved


def approved_orientation(conn,code):
    record=batch(conn,code)
    if not record["approved_orientation"]:
        raise DomainError(409,"Inspection batch orientation is not approved yet")
    return record["approved_orientation"]


def references(conn,code):
    return conn.execute("SELECT * FROM batch_reference_examples WHERE batch_code=%s ORDER BY code",
                        (code,)).fetchall()


def open_for_circuit(conn,circuit_code,*,lock=False):
    return conn.execute(
        "SELECT * FROM inspection_batches WHERE circuit_code=%s AND approved_orientation IS NULL"
        +(" FOR UPDATE" if lock else ""),(circuit_code,),
    ).fetchone()


def latest_for_circuit(conn,circuit_code):
    return conn.execute(
        "SELECT * FROM inspection_batches WHERE circuit_code=%s ORDER BY opened_at DESC,code DESC LIMIT 1",
        (circuit_code,),
    ).fetchone()
