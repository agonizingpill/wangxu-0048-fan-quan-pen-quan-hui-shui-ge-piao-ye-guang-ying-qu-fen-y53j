"""Resolve true and false alarms with different physical proof obligations."""
from psycopg.types.json import Jsonb
from core.errors import DomainError
from domain.alerts import current
from domain.diagnoses import diagnosis,suspension
from domain.dry_views import view
from domain.recovery import leaf_present,recovery


def closure(conn,code):
    row=conn.execute("SELECT * FROM grid_closures WHERE alert_code=%s",(code,)).fetchone()
    if not row:
        raise DomainError(404,"No grid closure recorded")
    return row


def close(conn,code,actor):
    alert=current(conn,code)
    if suspension(conn,code):
        raise DomainError(409,"Signing is suspended pending reconciliation of a recovery receipt")
    report=diagnosis(conn,code)
    dry=view(conn,code)
    leaf=leaf_present(conn,code,report)
    cleaning=recovery(conn,code)
    if any(actor==witness for witness in (alert["recorded_by"],dry and dry["recorded_by"],
                                          cleaning and cleaning["removed_by"])):
        raise DomainError(409,"Closure reviewer must be independent from field evidence")
    if leaf and not cleaning:
        raise DomainError(409,"Confirmed leaves require documented local recovery")
    if not leaf and cleaning:
        raise DomainError(409,"Existing recovery contradicts the current shadow evidence")
    proof={"training_digest":report["training_digest"],"dry_photo":dry and dry["photograph_ref"],
           "after_photo":cleaning and cleaning["after_photo"],"weighed_grams":cleaning and cleaning["weighed_grams"],
           "method":report["method"],"judgment":report["label"],
           "scores":report["probabilities"],"needs_dry_view":report["needs_dry_view"],
           "orientation_scores":report["orientation_scores"],"batch_code":report["batch_code"]}
    status="leaf_removed" if leaf else "shadow_false_alarm"
    if report["method"]=="confirmed":
        orientation=next(iter(report["orientation_scores"]))
    elif report["method"]=="dual":
        orientation="dual"
    else:
        orientation=None
    return conn.execute(
        "INSERT INTO grid_closures(alert_code,outcome,signed_by,proof,orientation,scores,dry_view_ref,batch_code) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (code,status,actor,Jsonb(proof),orientation,Jsonb(report["probabilities"]),
         dry and dry["photograph_ref"],report["batch_code"]),
    ).fetchone()
