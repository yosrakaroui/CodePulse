from __future__ import annotations

from rest_framework import serializers

from reports.services.builder import (
    CATEGORY_VALUES,
    CONFIDENCE_LABELS,
    SEVERITY_VALUES,
)


class ReportProjectSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    description = serializers.CharField(allow_blank=True)
    source_type = serializers.CharField()
    files_count = serializers.IntegerField()
    import_status = serializers.CharField()
    created_at = serializers.DateTimeField()


class ReportAnalysisSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    status = serializers.CharField()
    status_label = serializers.CharField()
    created_at = serializers.DateTimeField()
    started_at = serializers.DateTimeField(allow_null=True)
    completed_at = serializers.DateTimeField(allow_null=True)
    duration_ms = serializers.IntegerField(allow_null=True)
    files_scanned = serializers.IntegerField()
    truncated = serializers.BooleanField()
    error = serializers.CharField(allow_blank=True)
    warnings = serializers.ListField(child=serializers.DictField(), allow_empty=True)
    analyzer_status = serializers.DictField(child=serializers.DictField())


class ReportBreakdownSerializer(serializers.Serializer):
    value = serializers.CharField()
    label = serializers.CharField()
    count = serializers.IntegerField()


class ReportTopFileSerializer(serializers.Serializer):
    file_path = serializers.CharField()
    count = serializers.IntegerField()


class ReportSummarySerializer(serializers.Serializer):
    findings_total = serializers.IntegerField()
    files_with_findings = serializers.IntegerField()
    severity_counts = serializers.DictField(child=serializers.IntegerField())
    severity_breakdown = ReportBreakdownSerializer(many=True)
    category_counts = serializers.DictField(child=serializers.IntegerField())
    category_breakdown = ReportBreakdownSerializer(many=True)
    analyzer_counts = serializers.DictField(child=serializers.IntegerField())
    top_files = ReportTopFileSerializer(many=True)


class ReportFindingSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    analyzer = serializers.CharField()
    rule_id = serializers.CharField()
    category = serializers.ChoiceField(choices=CATEGORY_VALUES)
    category_label = serializers.CharField()
    severity = serializers.ChoiceField(choices=SEVERITY_VALUES)
    severity_label = serializers.CharField()
    confidence = serializers.ChoiceField(choices=tuple(CONFIDENCE_LABELS))
    confidence_label = serializers.CharField()
    title = serializers.CharField()
    message = serializers.CharField()
    remediation = serializers.CharField(allow_blank=True)
    file_path = serializers.CharField()
    line_start = serializers.IntegerField(allow_null=True)
    line_end = serializers.IntegerField(allow_null=True)
    column_start = serializers.IntegerField(allow_null=True)
    evidence = serializers.CharField(allow_blank=True)
    metadata = serializers.DictField()


class ReportAnalysisLimitsSerializer(serializers.Serializer):
    max_findings = serializers.IntegerField()
    max_findings_per_file = serializers.IntegerField()
    max_warnings = serializers.IntegerField()
    max_evidence_chars = serializers.IntegerField()


class ReportLimitationsSerializer(serializers.Serializer):
    items = serializers.ListField(child=serializers.CharField(), allow_empty=False)
    disclaimer = serializers.CharField()
    scope = serializers.CharField()
    generated_on_demand = serializers.BooleanField()
    analysis_limits = ReportAnalysisLimitsSerializer()


class ReportSerializer(serializers.Serializer):
    schema_version = serializers.CharField()
    generated_at = serializers.DateTimeField()
    project = ReportProjectSerializer()
    analysis = ReportAnalysisSerializer()
    summary = ReportSummarySerializer()
    findings = ReportFindingSerializer(many=True)
    limitations = ReportLimitationsSerializer()


class ReportErrorDetailSerializer(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField()
    details = serializers.JSONField(allow_null=True)
    request_id = serializers.CharField()


class ReportErrorSerializer(serializers.Serializer):
    error = ReportErrorDetailSerializer()
