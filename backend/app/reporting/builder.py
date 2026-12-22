"""Compiles reproducible management-ready reports from persisted artifacts only."""
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import utc_now
from app.db.models import (
    AgentRun,
    DatasetProfile,
    DatasetVersion,
    ForecastRun,
    Report,
    ResearchSource,
)
from app.reporting.exporters import render_pdf_report, render_xlsx_report
from app.services.audit import record_audit_event
from app.storage.factory import get_storage_backend


def create_and_export_report(
    db: Session,
    *,
    workspace_id: UUID,
    created_by: UUID,
    title: str,
    dataset_version_id: UUID | None = None,
    agent_run_id: UUID | None = None,
    request_id: str | None = None,
) -> Report:
    sections: list[dict] = []
    kpi_table: list[dict] = []
    assumptions: list[str] = [
        "All numeric summaries derive exclusively from persisted deterministic profiling, QueryPlan, and forecasting records.",
    ]
    limitations: list[str] = []
    summary_parts: list[str] = []

    if dataset_version_id is not None:
        ver = db.execute(
            select(DatasetVersion).where(
                DatasetVersion.id == dataset_version_id,
                DatasetVersion.workspace_id == workspace_id,
            )
        ).scalar_one_or_none()
        if ver is not None:
            prof = db.execute(
                select(DatasetProfile).where(DatasetProfile.dataset_version_id == ver.id)
            ).scalar_one_or_none()
            if prof is not None:
                q_score = float(prof.quality_score)
                kpi_table.append({"metric": "Data Quality Score", "value": f"{q_score:.1f} / 100", "source": str(ver.id)})
                kpi_table.append({"metric": "Rows Indexed", "value": f"{ver.row_count:,}", "source": str(ver.id)})
                kpi_table.append({"metric": "Duplicate Rows", "value": f"{prof.duplicate_row_count:,}", "source": str(prof.id)})
                summary_parts.append(
                    f"Dataset {ver.original_filename} ({ver.row_count:,} rows × {ver.column_count} cols) "
                    f"scored {q_score:.1f}/100 on data quality."
                )
                sections.append(
                    {
                        "heading": "Data Quality Overview",
                        "content": (
                            f"Missing cell ratio: {float(prof.missing_cell_ratio) * 100:.2f}%. "
                            f"Duplicates: {prof.duplicate_row_count:,}. "
                            f"Warnings raised: {len(prof.warnings_json or [])}."
                        ),
                        "evidence_ids": [str(ver.id), str(prof.id)],
                    }
                )

    if agent_run_id is not None:
        run = db.execute(
            select(AgentRun).where(AgentRun.id == agent_run_id, AgentRun.workspace_id == workspace_id)
        ).scalar_one_or_none()
        if run is not None:
            out = run.final_output_json or {}
            if out.get("final_summary"):
                summary_parts.append(str(out["final_summary"]))
            sections.append(
                {
                    "heading": "Multi-Agent Business Problem & Synthesis",
                    "content": (
                        f"Objective: {run.objective}. "
                        f"Provider/Model: {run.provider_used}/{run.model_used}. "
                        f"Agents executed: {', '.join(run.selected_agents_json or [])}."
                    ),
                    "evidence_ids": [str(run.id), *out.get("analytical_query_ids", [])],
                }
            )
            limitations.extend([str(x) for x in out.get("limitations", [])])

            sources = (
                db.execute(
                    select(ResearchSource).where(
                        ResearchSource.agent_run_id == run.id,
                        ResearchSource.workspace_id == workspace_id,
                    )
                )
                .scalars()
                .all()
            )
            if sources:
                sections.append(
                    {
                        "heading": "Verified Business Research Sources",
                        "content": " | ".join(f"{s.title} ({s.url})" for s in sources),
                        "evidence_ids": [str(s.id) for s in sources],
                    }
                )

    fc_stmt = select(ForecastRun).where(ForecastRun.workspace_id == workspace_id)
    if agent_run_id is not None:
        fc_stmt = fc_stmt.where(ForecastRun.agent_run_id == agent_run_id)
    elif dataset_version_id is not None:
        fc_stmt = fc_stmt.where(ForecastRun.dataset_version_id == dataset_version_id)
    latest_fc = db.execute(fc_stmt.order_by(ForecastRun.created_at.desc()).limit(1)).scalar_one_or_none()
    if latest_fc is not None:
        m = latest_fc.metrics_json or {}
        kpi_table.append({"metric": f"Forecast Model ({latest_fc.target_column})", "value": latest_fc.selected_model, "source": str(latest_fc.id)})
        if m.get("mae") is not None:
            kpi_table.append({"metric": "Forecast MAE (Holdout)", "value": str(m["mae"]), "source": str(latest_fc.id)})
        sections.append(
            {
                "heading": "Predictive Forecasting",
                "content": (
                    f"Target: {latest_fc.target_column} ({latest_fc.frequency}, horizon={latest_fc.horizon}). "
                    f"Status: {latest_fc.status}. Model: {latest_fc.selected_model}. "
                    f"MAE={m.get('mae')}, RMSE={m.get('rmse')}, MAPE={m.get('mape')}."
                ),
                "evidence_ids": [str(latest_fc.id)],
            }
        )
        fc_assump = latest_fc.assumptions_json or {}
        assumptions.extend([str(x) for x in fc_assump.get("assumptions", [])])
        limitations.extend([str(x) for x in fc_assump.get("limitations", [])])

    if not limitations:
        limitations.append("Report reflects only the snapshot of data and completed analyses present at generation time.")

    exec_summary = " ".join(summary_parts) or "Report generated from current workspace artifacts."

    report = Report(
        workspace_id=workspace_id,
        dataset_version_id=dataset_version_id,
        agent_run_id=agent_run_id,
        title=title.strip(),
        report_json={},
        status="generating",
        created_by=created_by,
    )
    db.add(report)
    db.flush()

    report_doc = {
        "report_id": str(report.id),
        "title": report.title,
        "created_at": utc_now().isoformat(),
        "executive_summary": exec_summary,
        "sections": sections,
        "kpi_table": kpi_table,
        "assumptions": assumptions,
        "limitations": limitations,
    }
    pdf_bytes = render_pdf_report(report_doc)
    xlsx_bytes = render_xlsx_report(report_doc)

    storage = get_storage_backend()
    pdf_key = f"reports/{workspace_id}/{report.id}/report.pdf"
    xlsx_key = f"reports/{workspace_id}/{report.id}/report.xlsx"
    storage.put(pdf_key, pdf_bytes, content_type="application/pdf")
    storage.put(
        xlsx_key,
        xlsx_bytes,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    report.report_json = report_doc
    report.storage_key_pdf = pdf_key
    report.storage_key_xlsx = xlsx_key
    report.status = "ready"

    record_audit_event(
        db,
        actor_type="user",
        actor_user_id=created_by,
        workspace_id=workspace_id,
        action="report.generated",
        resource_type="report",
        resource_id=str(report.id),
        request_id=request_id,
        details={"title": report.title, "formats": ["pdf", "xlsx"]},
    )
    db.flush()
    return report
