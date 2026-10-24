from __future__ import annotations

import io
import logging
import os
import re
from functools import partial
from xml.sax.saxutils import escape

from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.text import slugify

logger = logging.getLogger("codepulse.reports")

DEJAVU_DIR = "/usr/share/fonts/truetype/dejavu"
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
FONT_CACHE: tuple[str, str, str] | None = None


def report_filename(report: dict, extension: str) -> str:
    project = report.get("project") or {}
    analysis = report.get("analysis") or {}
    project_slug = slugify(str(project.get("name", "")))[:40] or "projet"
    short_id = str(analysis.get("id", ""))[:8] or "analyse"
    return f"rapport-{project_slug}-{short_id}.{extension}"


def render_html(report: dict) -> str:
    return render_to_string("reports/report.html", {"report": report})


def _fonts() -> tuple[str, str, str]:
    global FONT_CACHE
    if FONT_CACHE is not None:
        return FONT_CACHE

    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        regular = os.path.join(DEJAVU_DIR, "DejaVuSans.ttf")
        bold = os.path.join(DEJAVU_DIR, "DejaVuSans-Bold.ttf")
        mono = os.path.join(DEJAVU_DIR, "DejaVuSansMono.ttf")
        if os.path.isfile(regular) and os.path.isfile(bold):
            pdfmetrics.registerFont(TTFont("CodePulseSans", regular))
            pdfmetrics.registerFont(TTFont("CodePulseSans-Bold", bold))
            mono_name = "CodePulseSans"
            if os.path.isfile(mono):
                pdfmetrics.registerFont(TTFont("CodePulseMono", mono))
                mono_name = "CodePulseMono"
            FONT_CACHE = ("CodePulseSans", "CodePulseSans-Bold", mono_name)
            return FONT_CACHE
    except (ImportError, OSError, ValueError) as exc:
        logger.warning("Polices PDF DejaVu indisponibles, repli sur Helvetica (%s)", exc)

    FONT_CACHE = ("Helvetica", "Helvetica-Bold", "Courier")
    return FONT_CACHE


def _clean_text(value) -> str:
    text = "" if value is None else str(value)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return CONTROL_RE.sub(" ", text)


def _safe_text(value, *, unicode_ok: bool) -> str:
    text = _clean_text(value)
    if not unicode_ok:
        text = text.encode("cp1252", errors="replace").decode("cp1252")
    return escape(text).replace("\n", "<br/>")


def _format_datetime(value) -> str:
    if value is None:
        return "—"
    if timezone.is_aware(value):
        value = timezone.localtime(value)
    return value.strftime("%d/%m/%Y à %H:%M UTC")


def _format_duration(value) -> str:
    return f"{value} ms" if isinstance(value, int) else "—"


def _footer(canvas, doc, *, font_name: str, mono_name: str) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4

    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#d5dde5"))
    canvas.setLineWidth(0.4)
    canvas.line(36, 32, A4[0] - 36, 32)
    canvas.setFont(font_name, 7)
    canvas.setFillColor(colors.HexColor("#5c6b7a"))
    canvas.drawString(36, 20, "CodePulseAI · rapport confidentiel")
    canvas.setFont(mono_name, 7)
    canvas.drawRightString(A4[0] - 36, 20, f"Page {doc.page}")
    canvas.restoreState()


def render_pdf(report: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.platypus import (
        HRFlowable,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    regular_font, bold_font, mono_font = _fonts()
    unicode_ok = regular_font != "Helvetica"

    def text(value) -> str:
        return _safe_text(value, unicode_ok=unicode_ok)

    def paragraph(value, style, **kwargs) -> Paragraph:
        return Paragraph(text(value), style, **kwargs)

    base = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=base["Title"],
        fontName=bold_font,
        fontSize=20,
        leading=24,
        alignment=0,
        spaceAfter=4,
        textColor=colors.HexColor("#17202a"),
    )
    eyebrow_style = ParagraphStyle(
        "ReportEyebrow",
        parent=base["BodyText"],
        fontName=bold_font,
        fontSize=8,
        leading=11,
        textColor=colors.HexColor("#0b5f8a"),
        spaceAfter=2,
    )
    description_style = ParagraphStyle(
        "ReportDescription",
        parent=base["BodyText"],
        fontName=regular_font,
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#5c6b7a"),
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "ReportBody",
        parent=base["BodyText"],
        fontName=regular_font,
        fontSize=9,
        leading=12,
        spaceAfter=4,
    )
    small_style = ParagraphStyle(
        "ReportSmall",
        parent=body_style,
        fontSize=7.5,
        leading=10,
        textColor=colors.HexColor("#5c6b7a"),
    )
    h2_style = ParagraphStyle(
        "ReportH2",
        parent=base["Heading2"],
        fontName=bold_font,
        fontSize=13,
        leading=16,
        spaceBefore=14,
        spaceAfter=6,
        textColor=colors.HexColor("#17202a"),
    )
    h3_style = ParagraphStyle(
        "ReportH3",
        parent=base["Heading3"],
        fontName=bold_font,
        fontSize=10,
        leading=13,
        spaceBefore=6,
        spaceAfter=2,
    )
    code_style = ParagraphStyle(
        "ReportCode",
        parent=body_style,
        fontName=mono_font,
        fontSize=7.2,
        leading=9.5,
        textColor=colors.HexColor("#3c4b5a"),
        backColor=colors.HexColor("#f5f8fa"),
        borderPadding=3,
        spaceBefore=2,
        spaceAfter=4,
    )
    evidence_style = ParagraphStyle(
        "ReportEvidence",
        parent=code_style,
        fontSize=7,
        leading=9.2,
        borderColor=colors.HexColor("#d5dde5"),
        borderWidth=0.4,
        borderPadding=5,
    )
    limitation_style = ParagraphStyle(
        "ReportLimitation",
        parent=body_style,
        leftIndent=14,
        firstLineIndent=-14,
        spaceAfter=3,
    )
    table_body = ParagraphStyle(
        "ReportTableBody",
        parent=body_style,
        fontSize=8,
        leading=10,
        spaceAfter=0,
    )
    table_header = ParagraphStyle(
        "ReportTableHeader",
        parent=table_body,
        fontName=bold_font,
        textColor=colors.HexColor("#5c6b7a"),
    )
    table_right = ParagraphStyle(
        "ReportTableRight",
        parent=table_body,
        alignment=TA_RIGHT,
    )

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=36,
        rightMargin=36,
        topMargin=36,
        bottomMargin=44,
        title=_clean_text(f"Rapport d'analyse — {report['project']['name']}")[:200],
        author="CodePulseAI",
        subject="Rapport d'analyse statique",
        creator="CodePulseAI",
    )
    width = doc.width
    story = []

    story.append(paragraph("CodePulseAI · Rapport d'analyse statique", eyebrow_style))
    story.append(paragraph(report["project"]["name"], title_style))
    if report["project"].get("description"):
        story.append(paragraph(report["project"]["description"], description_style))
    story.append(
        paragraph(
            f"Généré le {_format_datetime(report.get('generated_at'))} · "
            f"Analyse {report['analysis']['id']} · "
            f"Statut {report['analysis'].get('status_label', report['analysis']['status'])}",
            small_style,
        )
    )

    disclaimer = Table(
        [[paragraph(report["limitations"]["disclaimer"], body_style)]],
        colWidths=[width],
        style=TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fff8e6")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#ead69b")),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        ),
    )
    story.extend([Spacer(1, 10), disclaimer])

    story.append(Paragraph("Synthèse", h2_style))
    summary = report["summary"]
    stats = [
        [
            paragraph("Findings", table_header),
            paragraph("Fichiers concernés", table_header),
            paragraph("Fichiers analysés", table_header),
            paragraph("Durée", table_header),
        ],
        [
            paragraph(str(summary["findings_total"]), table_body),
            paragraph(str(summary["files_with_findings"]), table_body),
            paragraph(str(report["analysis"]["files_scanned"]), table_body),
            paragraph(_format_duration(report["analysis"].get("duration_ms")), table_body),
        ],
    ]
    story.append(
        Table(
            stats,
            colWidths=[width / 4] * 4,
            style=TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f5f8fa")),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d5dde5")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ]
            ),
        )
    )

    severity_rows = [[paragraph("Sévérité", table_header), paragraph("Findings", table_header)]]
    severity_rows.extend(
        [
            paragraph(row["label"], table_body),
            paragraph(str(row["count"]), table_right),
        ]
        for row in summary["severity_breakdown"]
    )
    story.append(Spacer(1, 8))
    story.append(
        Table(
            severity_rows,
            colWidths=[width * 0.75, width * 0.25],
            repeatRows=1,
            style=TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d5dde5")),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f5f8fa")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            ),
        )
    )

    story.append(Paragraph("Analyse", h2_style))
    analysis_rows = [
        ("Identifiant", str(report["analysis"]["id"])),
        ("Projet", str(report["project"]["id"])),
        (
            "Source",
            f"{report['project'].get('source_type', '—')} · "
            f"{report['project'].get('files_count', 0)} fichier(s)",
        ),
        ("Créée le", _format_datetime(report["analysis"].get("created_at"))),
        ("Terminée le", _format_datetime(report["analysis"].get("completed_at"))),
        ("Fichiers analysés", str(report["analysis"].get("files_scanned", 0))),
        ("Résultats tronqués", "Oui" if report["analysis"].get("truncated") else "Non"),
    ]
    story.append(
        Table(
            [
                [paragraph(label, table_header), paragraph(value, table_body)]
                for label, value in analysis_rows
            ],
            colWidths=[width * 0.28, width * 0.72],
            style=TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d5dde5")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            ),
        )
    )

    story.append(Paragraph("Répartition", h2_style))
    category_rows = [[paragraph("Catégorie", table_header), paragraph("Findings", table_header)]]
    category_rows.extend(
        [
            paragraph(row["label"], table_body),
            paragraph(str(row["count"]), table_right),
        ]
        for row in summary["category_breakdown"]
    )
    story.append(
        Table(
            category_rows,
            colWidths=[width * 0.75, width * 0.25],
            repeatRows=1,
            style=TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d5dde5")),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f5f8fa")),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            ),
        )
    )

    story.append(Paragraph("Analyseurs", h3_style))
    if summary["analyzer_counts"]:
        analyzer_rows = [
            [paragraph("Analyseur", table_header), paragraph("Findings", table_header)]
        ]
        analyzer_rows.extend(
            [
                paragraph(name, table_body),
                paragraph(str(count), table_right),
            ]
            for name, count in summary["analyzer_counts"].items()
        )
        story.append(
            Table(
                analyzer_rows,
                colWidths=[width * 0.75, width * 0.25],
                repeatRows=1,
                style=TableStyle(
                    [
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d5dde5")),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f5f8fa")),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ]
                ),
            )
        )
    else:
        story.append(Paragraph("Aucun finding.", table_body))

    story.append(Paragraph("Fichiers les plus concernés", h2_style))
    if summary["top_files"]:
        file_rows = [[paragraph("Fichier", table_header), paragraph("Findings", table_header)]]
        file_rows.extend(
            [
                paragraph(row["file_path"], table_body),
                paragraph(str(row["count"]), table_right),
            ]
            for row in summary["top_files"]
        )
        story.append(
            Table(
                file_rows,
                colWidths=[width * 0.8, width * 0.2],
                repeatRows=1,
                style=TableStyle(
                    [
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d5dde5")),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f5f8fa")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ]
                ),
            )
        )
    else:
        story.append(Paragraph("Aucun fichier concerné.", table_body))

    story.append(Paragraph(f"Findings ({summary['findings_total']})", h2_style))
    if not report["findings"]:
        story.append(
            paragraph(
                "Aucun finding n'a été enregistré pour cette analyse. "
                "Cela ne garantit pas l'absence de vulnérabilité.",
                body_style,
            )
        )
    for finding in report["findings"]:
        story.append(
            paragraph(
                f"{finding['severity_label']} — {finding['title']}",
                h3_style,
            )
        )
        story.append(
            paragraph(
                f"{finding['rule_id']} · {finding['analyzer']} · "
                f"{finding['category_label']} · confiance {finding['confidence_label']}",
                small_style,
            )
        )
        location = finding["file_path"]
        if finding.get("line_start"):
            location = f"{location}:{finding['line_start']}"
        story.append(paragraph(location, code_style))
        story.append(paragraph(finding["message"], body_style))
        if finding.get("evidence"):
            story.append(paragraph(finding["evidence"], evidence_style))
        if finding.get("remediation"):
            story.append(
                paragraph(
                    f"Recommandation : {finding['remediation']}",
                    body_style,
                )
            )
        story.append(
            HRFlowable(
                width="100%",
                thickness=0.4,
                color=colors.HexColor("#d5dde5"),
                spaceBefore=6,
                spaceAfter=6,
            )
        )

    warnings = report["analysis"].get("warnings") or []
    if warnings:
        story.append(Paragraph("Avertissements de l'analyse", h2_style))
        for warning in warnings:
            if not isinstance(warning, dict):
                continue
            line = f"{warning.get('analyzer', '')} · {warning.get('message', '')}".strip(" ·")
            if warning.get("file_path"):
                line += f" ({warning['file_path']}"
                if warning.get("line"):
                    line += f":{warning['line']}"
                line += ")"
            story.append(paragraph(line, limitation_style, bulletText="-"))

    story.append(Paragraph("Statut des analyseurs", h2_style))
    statuses = report["analysis"].get("analyzer_status") or {}
    if statuses:
        status_rows = [
            [
                paragraph("Analyseur", table_header),
                paragraph("Statut", table_header),
                paragraph("Findings", table_header),
                paragraph("Durée", table_header),
            ]
        ]
        for name, status in statuses.items():
            if not isinstance(status, dict):
                status = {}
            state = str(status.get("status", "—"))
            if status.get("reason"):
                state += f" ({status['reason']})"
            status_rows.append(
                [
                    paragraph(name, table_body),
                    paragraph(state, table_body),
                    paragraph(str(status.get("findings", "—")), table_body),
                    paragraph(_format_duration(status.get("duration_ms")), table_body),
                ]
            )
        story.append(
            Table(
                status_rows,
                colWidths=[width * 0.35, width * 0.35, width * 0.15, width * 0.15],
                repeatRows=1,
                style=TableStyle(
                    [
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d5dde5")),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f5f8fa")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ]
                ),
            )
        )
    else:
        story.append(Paragraph("Aucun statut d'analyseur disponible.", table_body))

    story.append(Paragraph("Limites de l'analyse", h2_style))
    for index, item in enumerate(report["limitations"]["items"], start=1):
        story.append(paragraph(f"{index}. {item}", limitation_style))

    story.append(
        paragraph(
            "Rapport généré à la demande par CodePulseAI à partir des findings stockés. "
            "Document confidentiel réservé au propriétaire du projet.",
            small_style,
        )
    )

    footer = partial(
        _footer,
        font_name=regular_font if regular_font != "Helvetica" else bold_font,
        mono_name=mono_font,
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
