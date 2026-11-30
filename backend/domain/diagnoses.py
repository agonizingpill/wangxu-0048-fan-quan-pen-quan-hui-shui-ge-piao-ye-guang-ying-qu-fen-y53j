"""Retain optical model support and whether a no-flow view is mandatory."""
from psycopg.types.json import Jsonb

from core.errors import DomainError
from core.jobs import enqueue
from domain import batches
from domain.alerts import current
from domain.optical_svm import fit,score


def diagnosis(conn,code,*,required=True):
    row=conn.execute("SELECT * FROM spectral_diagnoses WHERE alert_code=%s",(code,)).fetchone()
    if required and not row:
        raise DomainError(409,"No optical diagnosis for this return-grid alert")
    return row


def voided(conn,code):
    return conn.execute("SELECT 1 FROM diagnosis_voids WHERE alert_code=%s LIMIT 1",(code,)).fetchone() is not None


def suspension(conn,code):
    return conn.execute("SELECT * FROM signing_suspensions WHERE alert_code=%s",(code,)).fetchone()


def queue(conn,code):
    current(conn,code)
    job=enqueue(conn,"classify_return_grid",{"code":code})
    return job["id"]


def judge(rows,frame,reverse):
    scores,_,_=score(rows,frame,reverse)
    predicted=max(scores,key=scores.get)
    return predicted,scores


def ambiguous(frame,scores,predicted):
    return frame["glare"]>=.80 or scores[predicted]<.79


def _save(conn,code,method,label,scores,needs_dry_view,digest,count,
          orientation_scores=None,confirmed=False,batch_code=None):
    return conn.execute(
        "INSERT INTO spectral_diagnoses(alert_code,label,probabilities,needs_dry_view,training_digest,"
        "training_rows,method,orientation_scores,batch_code,confirmed) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (code,label,Jsonb(scores),needs_dry_view,digest,count,method,
         Jsonb(orientation_scores) if orientation_scores is not None else None,batch_code,confirmed),
    ).fetchone()


def _confirm(conn,code,frame,batch_row,orientation,rows,existing):
    predicted,scores=judge(rows,frame,orientation=="reversed")
    needs_dry_view=ambiguous(frame,scores,predicted)
    if existing:
        receipt=conn.execute("SELECT 1 FROM local_recoveries WHERE alert_code=%s",(code,)).fetchone()
        if predicted=="shadow" and receipt:
            conn.execute(
                "INSERT INTO signing_suspensions(alert_code,reason) VALUES (%s,%s) "
                "ON CONFLICT (alert_code) DO NOTHING",
                (code,"Re-judged shadow evidence conflicts with an existing recovery receipt"),
            )
        return conn.execute(
            "UPDATE spectral_diagnoses SET label=%s,probabilities=%s,needs_dry_view=%s,"
            "training_digest=%s,training_rows=%s,method='confirmed',orientation_scores=%s,"
            "batch_code=%s,confirmed=true WHERE alert_code=%s RETURNING *",
            (predicted,Jsonb(scores),needs_dry_view,batch_row["reference_digest"],len(rows),
             Jsonb({orientation:scores}),batch_row["code"],code),
        ).fetchone()
    return _save(conn,code,"confirmed",predicted,scores,needs_dry_view,
                 batch_row["reference_digest"],len(rows),{orientation:scores},True,batch_row["code"])


def calculate(conn,code):
    data=current(conn,code)
    earlier=diagnosis(conn,code,required=False)
    if earlier:
        if earlier["confirmed"]:
            conn.execute(
                "INSERT INTO diagnosis_voids(alert_code,reason) VALUES (%s,%s) ON CONFLICT DO NOTHING",
                (code,"Late dual judgment was voided by the approved orientation"),
            )
        return earlier
    if voided(conn,code):
        raise DomainError(409,"Dual judgment was voided by an earlier orientation approval")
    if not data["batch_code"]:
        probabilities,digest,count=fit(conn,data)
        predicted=max(probabilities,key=probabilities.get)
        return _save(conn,code,"single",predicted,probabilities,
                     ambiguous(data,probabilities,predicted),digest,count)
    batch_row=batches.batch(conn,data["batch_code"])
    rows=batches.references(conn,data["batch_code"])
    if batch_row["approved_orientation"]:
        # The approval landed first; this dual result has nothing left to decide.
        conn.execute(
            "INSERT INTO diagnosis_voids(alert_code,reason) VALUES (%s,%s) ON CONFLICT DO NOTHING",
            (code,"Late dual judgment was voided by the approved orientation"),
        )
        return _confirm(conn,code,data,batch_row,batch_row["approved_orientation"],rows,None)
    normal,normal_scores=judge(rows,data,False)
    reversed_,reversed_scores=judge(rows,data,True)
    agreed=normal==reversed_ and not ambiguous(data,normal_scores,normal) \
        and not ambiguous(data,reversed_scores,reversed_)
    return _save(conn,code,"dual",normal,normal_scores,not agreed,
                 batch_row["reference_digest"],len(rows),
                 {"normal":normal_scores,"reversed":reversed_scores},False,data["batch_code"])


def confirm(conn,code):
    """Re-judge one open cell with the batch reference and the approved orientation."""
    data=current(conn,code)
    if not data["batch_code"]:
        raise DomainError(409,"This alert does not belong to an inspection batch")
    if suspension(conn,code):
        raise DomainError(409,"Signing is suspended pending reconciliation of a recovery receipt")
    batch_row=batches.batch(conn,data["batch_code"])
    orientation=batches.approved_orientation(conn,data["batch_code"])
    rows=batches.references(conn,data["batch_code"])
    return _confirm(conn,code,data,batch_row,orientation,rows,diagnosis(conn,code,required=False))


def rejudge_batch(conn,batch_row):
    """Apply a late orientation approval to every still-open cell of the batch."""
    rows=batches.references(conn,batch_row["code"])
    orientation=batch_row["approved_orientation"]
    touched=[]
    cells=conn.execute(
        "SELECT a.* FROM grid_alerts a WHERE a.batch_code=%s "
        "AND NOT EXISTS (SELECT 1 FROM grid_closures c WHERE c.alert_code=a.code) "
        "ORDER BY a.code FOR UPDATE OF a",(batch_row["code"],),
    ).fetchall()
    for frame in cells:
        existing=diagnosis(conn,frame["code"],required=False)
        if existing and existing["confirmed"]:
            continue
        _confirm(conn,frame["code"],frame,batch_row,orientation,rows,existing)
        touched.append(frame["code"])
    return touched
